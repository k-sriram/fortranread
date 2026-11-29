! Independent reader for the documented corpus operation recipes.
program corpus_probe
  use iso_fortran_env, only: real64, int64, iostat_end
  implicit none
  integer :: u, ctl, ios, cios, count, width, step, row, j, k
  integer :: integers(256), counts(256)
  logical :: logicals(256)
  real(real64) :: reals(256)
  character(len=256) :: characters(256)
  character(len=1024) :: path, control_path
  character(len=64) :: label, family, name, suffix, field
  call get_command_argument(1,path)
  call get_command_argument(2,control_path)
  open(newunit=u,file=trim(path),status='old',action='read',form='formatted', &
    decimal='POINT',blank='NULL',pad='YES',round='NEAREST')
  open(newunit=ctl,file=trim(control_path),status='old',action='read')
  counts=0
  step=0
  do
    read(ctl,*,iostat=cios) label,family,count,width
    if (cios==iostat_end) exit
    if (cios/=0) error stop 'Malformed corpus control'
    step=step+1
    if (step>256) error stop 'Too many corpus steps'
    if (count<0) then
      if (-count>=step) error stop 'Invalid corpus dependency'
      count=counts(-count)
    end if
    if (count<0.or.count>256.or.width<0.or.width>256) error stop 'Corpus bounds'
    row=0
    do
      row=row+1
      name=label
      if (family=='tail') then
        write(suffix,'(I0)') row
        name=trim(label)//'_'//trim(suffix)
      end if
      select case(family)
      case('skip')
        read(u,*,iostat=ios)
      case('integers')
        read(u,*,iostat=ios) integers(:count)
      case('reals')
        read(u,*,iostat=ios) reals(:count)
      case('logicals')
        read(u,*,iostat=ios) logicals(:count)
      case('characters','tail')
        read(u,'(A)',iostat=ios) (characters(j)(:width),j=1,count)
      case default
        error stop 'Unknown corpus operation'
      end select
      write(*,'(A,1X,I0)') trim(name)//'.iostat',ios
      if (ios==0) then
        write(*,'(A)') trim(name)//'.condition OK'
      else if (ios==iostat_end) then
        write(*,'(A)') trim(name)//'.condition EOF'
      else
        write(*,'(A)') trim(name)//'.condition ERROR'
      end if
      if (ios/=0) stop
      if (family=='integers'.and.count==1) counts(step)=integers(1)
      do j=1,count
        write(suffix,'(I0)') j
        field=trim(name)//'.value_'//trim(suffix)
        select case(family)
        case('integers')
          write(*,'(A,1X,I0)') trim(field),integers(j)
        case('reals')
          write(*,'(A,1X,Z16.16)') trim(field),transfer(reals(j),0_int64)
        case('logicals')
          write(*,'(A,1X,I0)') trim(field),merge(1,0,logicals(j))
        case('characters','tail')
          write(*,'(A,1X,A)',advance='no') trim(field),'hex:'
          do k=1,width
            write(*,'(Z2.2)',advance='no') iachar(characters(j)(k:k))
          end do
          write(*,*)
        end select
      end do
      if (family/='tail') exit
    end do
  end do
end program corpus_probe
