program integration_probe
  use iso_fortran_env, only: int64, real64
  implicit none
  integer :: u, ios, n, m
  real(real64) :: x
  character(12) :: buffer
  character(3) :: word
  character(16) :: connection_form

  open(newunit=u,status='scratch',form='formatted')
  write(u,'(A)') '2 1.25 extra', '0042', '0012  2.50', '7 8'
  rewind(u)
  read(u,*,iostat=ios) n,x
  call condition('mixed.list',ios)
  if(ios==0) then
    call integer_value('mixed.n',n)
    call real_value('mixed.x',x)
  end if
  read(u,'(I4)',iostat=ios) n
  call condition('mixed.explicit',ios)
  if(ios==0) call integer_value('mixed.answer',n)
  read(u,'(A)',iostat=ios) buffer
  call condition('mixed.character',ios)
  read(buffer,'(I4,F6.2)',iostat=ios) n,x
  call condition('mixed.internal',ios)
  if(ios==0) then
    call integer_value('mixed.internal_n',n)
    call real_value('mixed.internal_x',x)
  end if
  read(u,*,iostat=ios) n,m
  call condition('mixed.final',ios)
  if(ios==0) then
    call integer_value('mixed.final_n',n)
    call integer_value('mixed.final_m',m)
  end if
  read(u,*,iostat=ios) n
  call condition('mixed.eof',ios)
  backspace(u)
  backspace(u)
  read(u,'(I1,1X,I1)',iostat=ios) n,m
  call condition('mixed.backspace',ios)
  if(ios==0) call integer_value('mixed.backspace_m',m)
  close(u)

  open(newunit=u,status='scratch',form='formatted')
  write(u,'(A)') 'bad','2.50'
  rewind(u)
  read(u,*,iostat=ios) n
  call condition('text.failure',ios)
  rewind(u)
  read(u,'(A3)',iostat=ios) word
  call condition('text.recovered',ios)
  if(ios==0) write(*,'(A,1X,A,3Z2.2)') 'text.word','hex:',iachar(word(1:1)),iachar(word(2:2)),iachar(word(3:3))
  read(u,'(F4.2)',iostat=ios) x
  call condition('text.following',ios)
  if(ios==0) call real_value('text.x',x)
  close(u)

  open(newunit=u,status='scratch',form='unformatted')
  write(u) 11
  write(u) 22,33
  rewind(u)
  read(u,iostat=ios) n,m
  call condition('binary.failure',ios)
  rewind(u)
  read(u,iostat=ios) n
  call condition('binary.recovered',ios)
  if(ios==0) call integer_value('binary.n',n)
  read(u,iostat=ios) n
  call condition('binary.partial',ios)
  if(ios==0) call integer_value('binary.partial_n',n)
  read(u,iostat=ios) n
  call condition('binary.eof',ios)
  backspace(u)
  backspace(u)
  read(u,iostat=ios) n,m
  call condition('binary.backspace',ios)
  if(ios==0) call integer_value('binary.backspace_m',m)
  close(u)

  ! Reproduce the otherwise unopened numeric unit used by the audited branch.
  open(newunit=u,file='fort.53',status='replace',form='unformatted')
  write(u) 5,6,7
  close(u)
  read(53,iostat=ios) n,m
  call condition('connection.implicit',ios)
  if(ios==0) call integer_value('connection.value',m)
  inquire(unit=53,form=connection_form)
  write(*,'(A,1X,A)') 'connection.form',trim(connection_form)
  close(53)
  open(unit=53,file='fort.53',status='old',form='formatted')
  read(53,iostat=ios) n
  call condition('connection.form_mismatch',ios)
  close(53,status='delete')
contains
  subroutine condition(label,status)
    character(*) :: label
    integer :: status
    if(status==0) then
      write(*,'(A,1X,A)') label,'OK'
    else if(is_iostat_end(status)) then
      write(*,'(A,1X,A)') label,'EOF'
    else
      write(*,'(A,1X,A)') label,'ERROR'
    end if
  end subroutine
  subroutine integer_value(label,value)
    character(*) :: label
    integer :: value
    write(*,'(A,1X,I0)') label,value
  end subroutine
  subroutine real_value(label,value)
    character(*) :: label
    real(real64) :: value
    write(*,'(A,1X,Z16.16)') label,transfer(value,0_int64)
  end subroutine
end program
