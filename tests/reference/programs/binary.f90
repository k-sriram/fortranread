program binary_probe
  use iso_fortran_env, only: int8,int16,int32,int64,real32,real64,iostat_end
  implicit none
  integer,parameter :: int128=selected_int_kind(38)
  integer :: u,c,ios,j,k,count,length,n,sizes(8),grid(8,8),matrix(2,3)
  integer(int8) :: i1
  integer(int16) :: i2
  integer(int32) :: integers(16)
  integer(int64) :: i8
  integer(int128) :: i16
  real(real32) :: singles(16)
  real(real64) :: doubles(16)
  logical(kind=1) :: l1
  logical(kind=2) :: l2
  logical(kind=4) :: flags(16)
  logical(kind=8) :: l8
  logical(kind=16) :: l16
  character(len=256) :: strings(16)
  character(len=1024) :: path,controls
  character(len=512) :: line,message
  character(len=64) :: action,label,operation
  call get_command_argument(1,action)
  call get_command_argument(2,path)
  if(action=='generate')then
    call generate(trim(path))
    stop
  end if
  call get_command_argument(3,controls)
  open(newunit=u,file=trim(path),status='old',action='read',form='unformatted',access='sequential')
  open(newunit=c,file=trim(controls),status='old',action='read')
  do
    read(c,'(A)',iostat=ios)line
    if(ios==iostat_end)exit
    if(ios/=0)error stop 'Control input error'
    read(line,*,iostat=ios)label,operation,count,length
    if(ios/=0.or.count<0.or.count>16.or.length<0.or.length>256)error stop 'Invalid control'
    integers=99; singles=99; doubles=99; strings='INIT'; flags=.true.
    i1=99; i2=99; i8=99; i16=99; l1=.true.; l2=.true.; l8=.true.; l16=.true.
    n=2; sizes=2; grid=99; matrix=99; message=''
    select case(trim(operation))
    case('integers')
      read(u,iostat=ios,iomsg=message)integers(:count)
    case('singles')
      read(u,iostat=ios,iomsg=message)singles(:count)
    case('doubles')
      read(u,iostat=ios,iomsg=message)doubles(:count)
    case('logicals')
      read(u,iostat=ios,iomsg=message)flags(:count)
    case('characters')
      read(u,iostat=ios,iomsg=message)(strings(j)(:length),j=1,count)
    case('integer_kinds')
      read(u,iostat=ios,iomsg=message)i1,i2,integers(1),i8,i16
    case('logical_kinds')
      read(u,iostat=ios,iomsg=message)l1,l2,flags(1),l8,l16
    case('mixed')
      read(u,iostat=ios,iomsg=message)integers(1),singles(1),doubles(1),l1,flags(1),strings(1)(:6)
    case('dependent')
      read(u,iostat=ios,iomsg=message)n,(integers(j),j=1,max(0,n))
    case('nested')
      read(u,iostat=ios,iomsg=message)n,(sizes(k),(grid(j,k),j=1,max(0,sizes(k))),k=1,max(0,n))
    case('matrix')
      read(u,iostat=ios,iomsg=message)matrix
    case('empty')
      read(u,iostat=ios,iomsg=message)
    case('rewind')
      rewind(u,iostat=ios,iomsg=message)
    case('backspace')
      backspace(u,iostat=ios,iomsg=message)
    case default
      error stop 'Unknown operation'
    end select
    if(ios==0)then
      print '(A)',trim(label)//'.condition OK'
    else if(ios==iostat_end)then
      print '(A)',trim(label)//'.condition EOF'
    else
      print '(A)',trim(label)//'.condition ERROR'
    end if
    print '(A,I0)',trim(label)//'.iostat ',ios
    if(ios/=0)then
      call hex(trim(label)//'.message',trim(message))
      cycle
    end if
    select case(trim(operation))
    case('integers')
      do j=1,count
        call int_value(j,int(integers(j),int128))
      end do
    case('singles')
      do j=1,count
        call single_value(j,singles(j))
      end do
    case('doubles')
      do j=1,count
        call double_value(j,doubles(j))
      end do
    case('logicals')
      do j=1,count
        call bits_value(j,int(transfer(flags(j),0_int32),int128),8)
      end do
    case('characters')
      do j=1,count
        call char_value(j,strings(j)(:length))
      end do
    case('integer_kinds')
      call int_value(1,int(i1,int128));call int_value(2,int(i2,int128))
      call int_value(3,int(integers(1),int128));call int_value(4,int(i8,int128));call int_value(5,i16)
    case('logical_kinds')
      call bits_value(1,int(transfer(l1,0_int8),int128),2)
      call bits_value(2,int(transfer(l2,0_int16),int128),4)
      call bits_value(3,int(transfer(flags(1),0_int32),int128),8)
      call bits_value(4,int(transfer(l8,0_int64),int128),16)
      call bits_value(5,transfer(l16,0_int128),32)
    case('mixed')
      call int_value(1,int(integers(1),int128));call single_value(2,singles(1));call double_value(3,doubles(1))
      call bits_value(4,int(transfer(l1,0_int8),int128),2)
      call bits_value(5,int(transfer(flags(1),0_int32),int128),8);call char_value(6,strings(1)(:6))
    case('dependent')
      call int_value(1,int(n,int128))
      do j=1,max(0,n)
        call int_value(j+1,int(integers(j),int128))
      end do
    case('nested')
      call int_value(1,int(n,int128))
      do k=1,max(0,n)
        call int_value(10*k,int(sizes(k),int128))
        do j=1,max(0,sizes(k))
          call int_value(10*k+j,int(grid(j,k),int128))
        end do
      end do
    case('matrix')
      do k=1,3
        do j=1,2
          call int_value((k-1)*2+j,int(matrix(j,k),int128))
        end do
      end do
    end select
  end do
  close(c);close(u)
contains
  subroutine int_value(index,value)
    integer,intent(in)::index
    integer(int128),intent(in)::value
    character(len=20)::suffix
    write(suffix,'(I0)')index
    print '(A,I0)',trim(label)//'.value_'//trim(suffix)//' ',value
  end subroutine
  subroutine bits_value(index,value,width)
    integer,intent(in)::index,width
    integer(int128),intent(in)::value
    character(len=32)::encoded
    character(len=20)::suffix
    write(encoded,'(Z32.32)')value
    write(suffix,'(I0)')index
    print '(A)',trim(label)//'.value_'//trim(suffix)//' '//encoded(33-width:)
  end subroutine
  subroutine single_value(index,value)
    integer,intent(in)::index
    real(real32),intent(in)::value
    call bits_value(index,int(transfer(value,0_int32),int128),8)
  end subroutine
  subroutine double_value(index,value)
    integer,intent(in)::index
    real(real64),intent(in)::value
    call bits_value(index,int(transfer(value,0_int64),int128),16)
  end subroutine
  subroutine char_value(index,value)
    integer,intent(in)::index
    character(len=*),intent(in)::value
    character(len=20)::suffix
    write(suffix,'(I0)')index
    call hex(trim(label)//'.value_'//trim(suffix),value)
  end subroutine
  subroutine hex(key,value)
    character(len=*),intent(in)::key,value
    character(len=1024)::encoded
    integer::a
    encoded=''
    do a=1,len(value)
      write(encoded(2*a-1:2*a),'(Z2.2)')iachar(value(a:a))
    end do
    print '(A)',key//' hex:'//encoded(:2*len(value))
  end subroutine
  subroutine generate(directory)
    character(len=*),intent(in)::directory
    character(len=256)::all_units
    character(len=65537)::large
    character(len=6)::title
    integer(int32)::b4(16)
    integer(int64)::b8(16)
    integer::w,a
    title='A '//achar(0)//achar(255)//achar(13)//achar(10)
    do a=0,255
      all_units(a+1:a+1)=achar(a)
    end do
    large=repeat('Z',len(large))
    open(newunit=w,file=directory//'/sequence.bin',form='unformatted',status='replace')
    write(w)1,2,3
    write(w)-7
    close(w)
    open(newunit=w,file=directory//'/mixed.bin',form='unformatted',status='replace')
    write(w)-17,0.1_real32,-1.25_real64,.true._1,.false.,title
    write(w)91
    close(w)
    open(newunit=w,file=directory//'/empty.bin',form='unformatted',status='replace')
    write(w)
    write(w)title(:0)
    write(w)77
    close(w)
    open(newunit=w,file=directory//'/nothing.bin',form='unformatted',status='replace')
    close(w)
    open(newunit=w,file=directory//'/integers.bin',form='unformatted',status='replace')
    write(w)-huge(i1)-1_int8,-huge(i2)-1_int16,-huge(0)-1,-huge(i8)-1_int64,-huge(i16)-1_int128
    write(w)huge(i1),huge(i2),huge(0),huge(i8),huge(i16)
    close(w)
    open(newunit=w,file=directory//'/logicals.bin',form='unformatted',status='replace')
    write(w).false._1,.false._2,.false.,.false._8,.false._16
    write(w).true._1,.true._2,.true.,.true._8,.true._16
    close(w)
    b4=[int(z'00000000',int32),int(z'80000000',int32),int(z'3DCCCCCD',int32),int(z'00000001',int32), &
        int(z'007FFFFF',int32),int(z'00800000',int32),int(z'7F7FFFFF',int32),int(z'7F800000',int32), &
        int(z'FF800000',int32),int(z'7FC00000',int32),int(z'FFC12345',int32),int(z'7F800001',int32), &
        int(z'FF812345',int32),int(z'3F800000',int32),int(z'BF800000',int32),int(z'3EAAAAAB',int32)]
    b8=[int(z'0000000000000000',int64),int(z'8000000000000000',int64), &
        int(z'3FB999999999999A',int64),int(z'0000000000000001',int64), &
        int(z'000FFFFFFFFFFFFF',int64),int(z'0010000000000000',int64), &
        int(z'7FEFFFFFFFFFFFFF',int64),int(z'7FF0000000000000',int64), &
        int(z'FFF0000000000000',int64),int(z'7FF8000000000000',int64), &
        int(z'FFF8123456789ABC',int64),int(z'7FF0000000000001',int64), &
        int(z'FFF123456789ABCD',int64),int(z'3FF0000000000000',int64), &
        int(z'BFF0000000000000',int64),int(z'3FD5555555555555',int64)]
    open(newunit=w,file=directory//'/real4.bin',form='unformatted',status='replace')
    write(w)transfer(b4,singles)
    close(w)
    open(newunit=w,file=directory//'/real8.bin',form='unformatted',status='replace')
    write(w)transfer(b8,doubles)
    close(w)
    open(newunit=w,file=directory//'/characters.bin',form='unformatted',status='replace')
    write(w)all_units
    write(w)'END'
    close(w)
    open(newunit=w,file=directory//'/dependent.bin',form='unformatted',status='replace')
    write(w)3,10,20,30
    write(w)77
    close(w)
    open(newunit=w,file=directory//'/nested.bin',form='unformatted',status='replace')
    write(w)2,2,11,12,1,21
    write(w)-7
    close(w)
    open(newunit=w,file=directory//'/matrix.bin',form='unformatted',status='replace')
    matrix=reshape([11,12,21,22,31,32],[2,3])
    write(w)matrix
    write(w)-7
    close(w)
    open(newunit=w,file=directory//'/zero.bin',form='unformatted',status='replace')
    write(w)0,99,88
    write(w)77
    close(w)
    open(newunit=w,file=directory//'/short_dependent.bin',form='unformatted',status='replace')
    write(w)3,10
    write(w)77
    close(w)
    open(newunit=w,file=directory//'/large.bin',form='unformatted',status='replace')
    write(w)large
    write(w)123
    close(w)
  end subroutine
end program
